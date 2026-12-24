/** 基于原生 fetch 的请求封装：统一注入 JWT、解析响应并转换错误。 */

const API_BASE = (import.meta.env.VITE_API_BASE_URL || '/api').replace(/\/$/, '')
export const TOKEN_KEY = 'eqa_token'

/** 继承自 Error 的接口异常，保留 HTTP 状态码与后端附加数据。 */
export class ApiError extends Error {
  /** 保存服务端消息、HTTP 状态和业务数据。 */
  constructor(message, status = 0, code = 0, data = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.data = data
  }
}

/** 发送 API 请求并返回统一响应体中的 data 字段。 */
export async function request(path, options = {}) {
  const { method = 'GET', body, auth = true, signal } = options
  const headers = { Accept: 'application/json' }
  const token = localStorage.getItem(TOKEN_KEY)
  if (auth && token) headers.Authorization = `Bearer ${token}`

  let payloadBody
  if (body instanceof FormData) {
    payloadBody = body
  } else if (body !== undefined) {
    headers['Content-Type'] = 'application/json'
    payloadBody = JSON.stringify(body)
  }

  let response
  try {
    response = await fetch(`${API_BASE}${path}`, { method, headers, body: payloadBody, signal })
  } catch (error) {
    if (error.name === 'AbortError') throw error
    throw new ApiError('无法连接到后端服务，请确认 Flask 服务已经启动', 0)
  }

  let payload = null
  try {
    payload = await response.json()
  } catch {
    payload = null
  }

  if (!response.ok || !payload || payload.code !== 0) {
    const message = payload?.message || `请求失败（HTTP ${response.status}）`
    if (response.status === 401 && token) {
      window.dispatchEvent(new CustomEvent('eqa:unauthorized'))
    }
    throw new ApiError(message, response.status, payload?.code ?? response.status, payload?.data ?? null)
  }
  return payload.data
}

/**
 * 发送 POST 请求并按 Server-Sent Events 增量消费响应。
 * 每解析完一个完整事件就调用 onEvent(eventName, data)，全部结束返回 done 事件的 data。
 */
export async function streamRequest(path, options = {}) {
  const { body, auth = true, signal, onEvent } = options
  const headers = { Accept: 'text/event-stream', 'Content-Type': 'application/json' }
  const token = localStorage.getItem(TOKEN_KEY)
  if (auth && token) headers.Authorization = `Bearer ${token}`

  let response
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method: 'POST',
      headers,
      body: JSON.stringify(body ?? {}),
      signal,
    })
  } catch (error) {
    if (error.name === 'AbortError') throw error
    throw new ApiError('无法连接到后端服务，请确认 Flask 服务已经启动', 0)
  }

  if (!response.ok) {
    let payload = null
    try { payload = await response.json() } catch { payload = null }
    const message = payload?.message || `请求失败（HTTP ${response.status}）`
    if (response.status === 401 && token) window.dispatchEvent(new CustomEvent('eqa:unauthorized'))
    throw new ApiError(message, response.status, payload?.code ?? response.status, payload?.data ?? null)
  }
  if (!response.body || !(response.headers.get('Content-Type') || '').includes('text/event-stream')) {
    throw new ApiError('服务器没有返回有效的流式响应', response.status)
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''
  let finalData = null

  /** 解析一个以空行结束的 SSE 事件块，并回调前端事件处理器。 */
  const dispatchBlock = (block) => {
    let eventName = 'message'
    const dataLines = []
    for (const line of block.split('\n')) {
      if (!line || line.startsWith(':')) continue
      const separator = line.indexOf(':')
      const field = separator >= 0 ? line.slice(0, separator) : line
      let value = separator >= 0 ? line.slice(separator + 1) : ''
      if (value.startsWith(' ')) value = value.slice(1)
      if (field === 'event') eventName = value
      else if (field === 'data') dataLines.push(value)
    }
    if (!dataLines.length) return
    let data
    try { data = JSON.parse(dataLines.join('\n')) } catch { throw new ApiError('流式响应数据格式异常', 0) }
    if (eventName === 'error') {
      throw new ApiError(data.message || '模型生成中断，请稍后重试', data.code || 503, data.code || 503)
    }
    onEvent?.(eventName, data)
    if (eventName === 'done') finalData = data
  }

  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n')
      let boundary = buffer.indexOf('\n\n')
      while (boundary >= 0) {
        const block = buffer.slice(0, boundary)
        buffer = buffer.slice(boundary + 2)
        dispatchBlock(block)
        boundary = buffer.indexOf('\n\n')
      }
    }
    buffer += decoder.decode().replace(/\r\n/g, '\n')
    if (buffer.trim()) dispatchBlock(buffer.trim())
  } catch (error) {
    if (error.name === 'AbortError' || error instanceof ApiError) throw error
    throw new ApiError('回答连接意外中断，请检查模型服务后重试', 0)
  } finally {
    reader.releaseLock()
  }

  if (!finalData) throw new ApiError('回答流意外结束，请重试', 0)
  return finalData
}

