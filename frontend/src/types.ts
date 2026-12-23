export type Role = 'user' | 'assistant'

export type ModelId = 'deepseek-flash' | 'deepseek-v4-pro'

export type MessageStatus = 'streaming' | 'completed' | 'stopped' | 'error'

export interface User {
  id: number
  username: string
  created_at: string
}

export interface ConversationSummary {
  id: number
  title: string
  created_at: string
  updated_at: string
  message_count: number
}

export interface Source {
  url: string
  title?: string | null
  site_name?: string | null
  snippet?: string | null
  published_at?: string | null
  site_icon?: string | null
}

export interface ToolCall {
  index?: number
  id?: string
  type?: string
  kind?: string
  action?: {
    type?: string
    queries?: string[]
    url?: string
  }
  status?: string
  page?: {
    url?: string
    title?: string | null
    published_at?: string | null
  }
}

export interface ToolEvent {
  type: string
  step?: number
  call?: ToolCall
}

export interface ChatMessage {
  id: number
  role: Role
  content: string
  reasoning_content?: string | null
  model?: string | null
  thinking_enabled: boolean
  web_search_enabled: boolean
  sources?: Source[] | null
  annotations?: unknown[] | null
  status: MessageStatus
  error_message?: string | null
  created_at: string
}

/** Client-side message model with fields that only exist while streaming. */
export interface UiMessage extends ChatMessage {
  toolCalls?: ToolCall[]
  thinkingSeconds?: number
  clientTemp?: boolean
}

export interface ConversationDetail {
  id: number
  title: string
  created_at: string
  updated_at: string
  messages: ChatMessage[]
}

export interface ChatSettings {
  model: ModelId
  thinking: boolean
  webSearch: boolean
}

export interface StreamMeta {
  conversation_id: number
  title: string
  user_message_id: number
  assistant_message_id: number
  model: ModelId
  thinking: boolean
  web_search: boolean
}

export interface StreamDone {
  message_id: number
  status: MessageStatus
  finish_reason?: string | null
  usage?: Record<string, unknown> | null
}

export interface StreamError {
  code: string
  message: string
}

export const MODEL_OPTIONS: { id: ModelId; label: string; short: string; description: string }[] = [
  { id: 'deepseek-flash', label: 'DeepSeek Flash', short: 'Flash', description: '响应更快，适合日常对话' },
  { id: 'deepseek-v4-pro', label: 'DeepSeek V4 Pro', short: 'V4 Pro', description: '能力更强，适合复杂推理与创作' },
]

export function modelLabel(model?: string | null): string {
  return MODEL_OPTIONS.find((option) => option.id === model)?.label ?? model ?? ''
}

export function modelShortLabel(model?: string | null): string {
  return MODEL_OPTIONS.find((option) => option.id === model)?.short ?? model ?? ''
}
