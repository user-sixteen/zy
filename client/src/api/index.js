/** 按业务域划分的接口集合，所有方法返回 Promise 并直接给出 data。 */
import { request, streamRequest } from './http'

/** 根据参数对象拼接查询字符串，自动忽略空值。 */
function toQuery(params = {}) {
  const query = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') query.set(key, String(value))
  })
  const text = query.toString()
  return text ? `?${text}` : ''
}

export const authApi = {
  /** 使用用户名和密码登录并获取 JWT。 */
  login: (credentials) => request('/auth/login', { method: 'POST', body: credentials, auth: false }),
  /** 获取当前令牌对应的用户资料。 */
  me: () => request('/auth/me'),
  /** 通知服务端退出登录。 */
  logout: () => request('/auth/logout', { method: 'POST' }),
}

export const dashboardApi = {
  /** 获取管理员首页的全部统计数据。 */
  get: () => request('/admin/dashboard'),
}

export const documentApi = {
  /** 分页查询文档列表。 */
  list: (params) => request(`/documents${toQuery(params)}`),
  /** 以 multipart/form-data 上传文档并触发向量化。 */
  upload: (formData) => request('/documents', { method: 'POST', body: formData }),
  /** 删除指定文档及其知识向量。 */
  remove: (id) => request(`/documents/${id}`, { method: 'DELETE' }),
  /** 只读获取从原始文档中提取的正文，用于知识内容预览。 */
  content: (id) => request(`/documents/${id}/content`),
}

export const knowledgeBaseApi = {
  /** 获取当前用户可见的全部知识库及其文档统计。 */
  list: () => request('/knowledge-bases'),
  /** 管理员创建知识库，服务端同时建立对应的独立 Chroma collection。 */
  create: (payload) => request('/knowledge-bases', { method: 'POST', body: payload }),
}

export const chatApi = {
  /** 获取当前用户的历史会话列表。 */
  conversations: () => request('/chat/conversations'),
  /** 获取单个会话的消息时间线。 */
  messages: (id) => request(`/chat/conversations/${id}/messages`),
  /** 删除一条历史会话。 */
  removeConversation: (id) => request(`/chat/conversations/${id}`, { method: 'DELETE' }),
  /** 提交问题；conversationId 为空时创建新会话，knowledgeBaseId 决定检索哪个独立向量库。 */
  ask: (question, conversationId = null, knowledgeBaseId = null) =>
    request('/chat/ask', {
      method: 'POST',
      body: { question, conversation_id: conversationId, knowledge_base_id: knowledgeBaseId },
    }),
  /** 使用 SSE 流式提问；onEvent 会依次收到 sources、token 和 done 事件。 */
  askStream: (question, conversationId, knowledgeBaseId, onEvent, signal) =>
    streamRequest('/chat/ask/stream', {
      body: { question, conversation_id: conversationId, knowledge_base_id: knowledgeBaseId },
      onEvent,
      signal,
    }),
}

