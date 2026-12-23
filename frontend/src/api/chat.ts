import { authHeaders, extractErrorMessage, UNAUTHORIZED_EVENT } from './http'
import { clearSession } from '../lib/storage'
import type {
  ModelId,
  StreamDone,
  StreamError,
  StreamMeta,
  ToolEvent,
} from '../types'

export interface StreamHandlers {
  onMeta: (meta: StreamMeta) => void
  onReasoning: (delta: string) => void
  onContent: (delta: string) => void
  onTool: (event: ToolEvent) => void
  onSources: (sources: import('../types').Source[]) => void
  onDone: (done: StreamDone) => void
  onError: (error: StreamError) => void
}

export interface ChatStreamParams {
  conversationId: number | null
  content: string
  model: ModelId
  thinking: boolean
  webSearch: boolean
}

/** Raised for transport / HTTP failures before or during the stream. */
export class ChatStreamError extends Error {
  code: string
  status: number

  constructor(code: string, message: string, status = 0) {
    super(message)
    this.name = 'ChatStreamError'
    this.code = code
    this.status = status
  }
}

export function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === 'AbortError'
}

/**
 * POST /api/chat/stream and dispatch SSE events.
 * Resolves when the stream ends; throws ChatStreamError on HTTP/transport errors,
 * or DOMException("AbortError") when the signal is aborted.
 */
export async function streamChat(
  params: ChatStreamParams,
  handlers: StreamHandlers,
  signal: AbortSignal,
): Promise<void> {
  let response: Response
  try {
    response = await fetch('/api/chat/stream', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'text/event-stream',
        ...authHeaders(),
      },
      body: JSON.stringify({
        conversation_id: params.conversationId,
        content: params.content,
        model: params.model,
        thinking: params.thinking,
        web_search: params.webSearch,
      }),
      signal,
    })
  } catch (error) {
    if (isAbortError(error)) throw error
    throw new ChatStreamError('network_error', '网络异常，无法连接到服务器')
  }

  if (!response.ok) {
    if (response.status === 401) {
      clearSession()
      window.dispatchEvent(new CustomEvent(UNAUTHORIZED_EVENT))
    }
    const message = await extractErrorMessage(response)
    throw new ChatStreamError(response.status === 401 ? 'unauthorized' : 'http_error', message, response.status)
  }
  if (!response.body) {
    throw new ChatStreamError('no_body', '浏览器不支持流式响应')
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''

  const dispatch = (block: string) => {
    let eventName = 'message'
    const dataLines: string[] = []
    for (const rawLine of block.split('\n')) {
      const line = rawLine.endsWith('\r') ? rawLine.slice(0, -1) : rawLine
      if (!line || line.startsWith(':')) continue
      if (line.startsWith('event:')) {
        eventName = line.slice(6).trim()
      } else if (line.startsWith('data:')) {
        const value = line.slice(5)
        dataLines.push(value.startsWith(' ') ? value.slice(1) : value)
      }
    }
    if (dataLines.length === 0) return
    let data: unknown
    try {
      data = JSON.parse(dataLines.join('\n'))
    } catch {
      return
    }
    switch (eventName) {
      case 'meta':
        handlers.onMeta(data as StreamMeta)
        break
      case 'reasoning':
        handlers.onReasoning((data as { delta: string }).delta)
        break
      case 'content':
        handlers.onContent((data as { delta: string }).delta)
        break
      case 'tool':
        handlers.onTool(data as ToolEvent)
        break
      case 'sources':
        handlers.onSources((data as { sources: import('../types').Source[] }).sources)
        break
      case 'done':
        handlers.onDone(data as StreamDone)
        break
      case 'error':
        handlers.onError(data as StreamError)
        break
      default:
        break
    }
  }

  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n')
      let boundary = buffer.indexOf('\n\n')
      while (boundary !== -1) {
        const block = buffer.slice(0, boundary)
        buffer = buffer.slice(boundary + 2)
        if (block.trim()) dispatch(block)
        boundary = buffer.indexOf('\n\n')
      }
    }
    buffer += decoder.decode()
    if (buffer.trim()) {
      for (const block of buffer.replace(/\r\n/g, '\n').split('\n\n')) {
        if (block.trim()) dispatch(block)
      }
    }
  } catch (error) {
    if (isAbortError(error)) throw error
    throw new ChatStreamError('stream_interrupted', '连接中断，回答可能不完整')
  } finally {
    try {
      reader.releaseLock()
    } catch {
      // reader already released
    }
  }
}
