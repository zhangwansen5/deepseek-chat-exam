import { useCallback, useEffect, useRef, useState } from 'react'
import { ChatStreamError, isAbortError, streamChat } from '../api/chat'
import {
  createConversation,
  deleteConversation as deleteConversationApi,
  getConversation,
  listConversations,
  renameConversation as renameConversationApi,
} from '../api/conversations'
import { ApiError } from '../api/http'
import type {
  ConversationSummary,
  Source,
  StreamError,
  StreamMeta,
  ToolCall,
  ToolEvent,
  UiMessage,
} from '../types'
import { useSettings } from './useSettings'

export interface Toast {
  id: number
  message: string
}

interface LiveStream {
  /** Current id of the optimistic assistant message (temp id until `meta`). */
  token: number
  content: string
  reasoning: string
  sources: Source[]
  toolCalls: ToolCall[]
  hasMeta: boolean
  startedAt: number
  firstContentAt: number | null
  done: boolean
}

export function useChat() {
  const { settings, updateSettings } = useSettings()
  const [conversations, setConversations] = useState<ConversationSummary[]>([])
  const [activeId, setActiveId] = useState<number | null>(null)
  const [messages, setMessages] = useState<UiMessage[]>([])
  const [loadingList, setLoadingList] = useState(true)
  const [listError, setListError] = useState('')
  const [loadingConversation, setLoadingConversation] = useState(false)
  const [streaming, setStreaming] = useState(false)
  const [elapsedSeconds, setElapsedSeconds] = useState(0)
  const [toast, setToast] = useState<Toast | null>(null)

  const activeIdRef = useRef<number | null>(null)
  const toastTimer = useRef<number | null>(null)
  const settingsRef = useRef(settings)
  settingsRef.current = settings
  const streamingRef = useRef(false)
  const abortRef = useRef<AbortController | null>(null)
  const liveRef = useRef<LiveStream | null>(null)
  const frameRef = useRef<number | null>(null)
  const elapsedTimerRef = useRef<number | null>(null)
  const streamSeqRef = useRef(0)
  const fetchListRef = useRef<() => void>(() => undefined)

  const showToast = useCallback((message: string) => {
    setToast({ id: Date.now(), message })
    if (toastTimer.current) window.clearTimeout(toastTimer.current)
    toastTimer.current = window.setTimeout(() => setToast(null), 3600)
  }, [])

  /** Flush accumulated stream state into the assistant message (batched per frame). */
  const flushLive = useCallback((patch?: Partial<UiMessage>, target?: LiveStream) => {
    const live = target ?? liveRef.current
    if (!live) return
    if (!target && frameRef.current !== null) {
      cancelAnimationFrame(frameRef.current)
      frameRef.current = null
    }
    const snapshot = {
      content: live.content,
      reasoning_content: live.reasoning || null,
      sources: live.sources,
      toolCalls: live.toolCalls,
      thinkingSeconds:
        live.firstContentAt !== null
          ? Math.max(1, Math.min(600, Math.round((live.firstContentAt - live.startedAt) / 1000)))
          : undefined,
    }
    const id = live.token
    setMessages((prev) =>
      prev.map((message) => (message.id === id ? { ...message, ...snapshot, ...patch } : message)),
    )
  }, [])

  const scheduleFlush = useCallback(() => {
    if (frameRef.current !== null) return
    frameRef.current = requestAnimationFrame(() => {
      frameRef.current = null
      flushLive()
    })
  }, [flushLive])

  const selectConversation = useCallback(
    async (id: number) => {
      if (streamingRef.current) return
      activeIdRef.current = id
      setActiveId(id)
      setLoadingConversation(true)
      try {
        const detail = await getConversation(id)
        if (activeIdRef.current !== id) return
        // A message still marked "streaming" in the database can only come from an
        // interrupted server process; present it as stopped instead of spinning forever.
        setMessages(
          detail.messages.map((message) => ({
            ...message,
            status: message.status === 'streaming' ? 'stopped' : message.status,
          })),
        )
      } catch (error) {
        if (activeIdRef.current !== id) return
        if (error instanceof ApiError && error.status === 404) {
          setConversations((prev) => prev.filter((item) => item.id !== id))
          activeIdRef.current = null
          setActiveId(null)
          setMessages([])
        }
        showToast(error instanceof Error ? error.message : '加载会话失败')
      } finally {
        if (activeIdRef.current === id) setLoadingConversation(false)
      }
    },
    [showToast],
  )

  const fetchConversations = useCallback(async () => {
    try {
      const items = await listConversations()
      setConversations(items)
      setListError('')
      setLoadingList(false)
      if (items.length > 0 && activeIdRef.current === null) {
        void selectConversation(items[0].id)
      }
    } catch (error) {
      setListError(error instanceof Error ? error.message : '加载会话失败')
      setLoadingList(false)
    }
  }, [selectConversation])

  fetchListRef.current = () => {
    void fetchConversations()
  }

  useEffect(() => {
    void fetchConversations()
  }, [fetchConversations])

  const newConversation = useCallback(async () => {
    if (streamingRef.current) return
    const current = conversations.find((item) => item.id === activeIdRef.current)
    if (current && current.message_count === 0 && current.title === '新对话') {
      return
    }
    try {
      const created = await createConversation()
      setConversations((prev) => [created, ...prev])
      activeIdRef.current = created.id
      setActiveId(created.id)
      setMessages([])
      setLoadingConversation(false)
    } catch (error) {
      showToast(error instanceof Error ? error.message : '新建会话失败')
    }
  }, [conversations, showToast])

  const renameConversation = useCallback(
    async (id: number, title: string) => {
      try {
        const updated = await renameConversationApi(id, title)
        setConversations((prev) => prev.map((item) => (item.id === id ? { ...item, ...updated } : item)))
      } catch (error) {
        showToast(error instanceof Error ? error.message : '重命名失败')
        throw error
      }
    },
    [showToast],
  )

  const removeConversation = useCallback(
    async (id: number) => {
      if (streamingRef.current) return
      try {
        await deleteConversationApi(id)
      } catch (error) {
        if (!(error instanceof ApiError && error.status === 404)) {
          showToast(error instanceof Error ? error.message : '删除会话失败')
          return
        }
      }
      const remaining = conversations.filter((item) => item.id !== id)
      setConversations(remaining)
      if (activeIdRef.current === id) {
        if (remaining.length > 0) {
          void selectConversation(remaining[0].id)
        } else {
          activeIdRef.current = null
          setActiveId(null)
          setMessages([])
          setLoadingConversation(false)
        }
      }
    },
    [conversations, selectConversation, showToast],
  )

  const stopStreaming = useCallback(() => {
    const live = liveRef.current
    if (live && !live.done) {
      live.done = true
      flushLive({ status: 'stopped' }, live)
    }
    abortRef.current?.abort()
  }, [flushLive])

  const sendMessage = useCallback(
    async (rawContent: string) => {
      const content = rawContent.trim()
      if (!content || streamingRef.current) return

      const currentSettings = settingsRef.current
      const seq = ++streamSeqRef.current
      const tempUserId = -seq * 2
      const tempAssistantId = -seq * 2 - 1
      const nowIso = new Date().toISOString()

      const userMessage: UiMessage = {
        id: tempUserId,
        role: 'user',
        content,
        model: currentSettings.model,
        thinking_enabled: currentSettings.thinking,
        web_search_enabled: currentSettings.webSearch,
        status: 'completed',
        created_at: nowIso,
        clientTemp: true,
      }
      const assistantMessage: UiMessage = {
        id: tempAssistantId,
        role: 'assistant',
        content: '',
        reasoning_content: null,
        model: currentSettings.model,
        thinking_enabled: currentSettings.thinking,
        web_search_enabled: currentSettings.webSearch,
        sources: [],
        status: 'streaming',
        created_at: nowIso,
        toolCalls: [],
        clientTemp: true,
      }

      const live: LiveStream = {
        token: tempAssistantId,
        content: '',
        reasoning: '',
        sources: [],
        toolCalls: [],
        hasMeta: false,
        startedAt: performance.now(),
        firstContentAt: null,
        done: false,
      }
      liveRef.current = live

      setMessages((prev) => [...prev, userMessage, assistantMessage])
      streamingRef.current = true
      setStreaming(true)
      setElapsedSeconds(0)
      elapsedTimerRef.current = window.setInterval(() => {
        setElapsedSeconds(Math.floor((performance.now() - live.startedAt) / 1000))
      }, 500)

      const controller = new AbortController()
      abortRef.current = controller
      const conversationIdAtStart = activeIdRef.current

      const finish = () => {
        if (elapsedTimerRef.current) {
          window.clearInterval(elapsedTimerRef.current)
          elapsedTimerRef.current = null
        }
        if (abortRef.current === controller) abortRef.current = null
        if (liveRef.current === live) liveRef.current = null
        streamingRef.current = false
        setStreaming(false)
      }

      const handleMeta = (meta: StreamMeta) => {
        live.hasMeta = true
        activeIdRef.current = meta.conversation_id
        setActiveId(meta.conversation_id)
        setMessages((prev) =>
          prev.map((message) => {
            if (message.id === tempUserId) {
              return { ...message, id: meta.user_message_id, clientTemp: false, created_at: new Date().toISOString() }
            }
            if (message.id === tempAssistantId) {
              return { ...message, id: meta.assistant_message_id, clientTemp: false }
            }
            return message
          }),
        )
        live.token = meta.assistant_message_id
        setConversations((prev) => {
          const now = new Date().toISOString()
          const existing = prev.find((item) => item.id === meta.conversation_id)
          if (existing) {
            const updated: ConversationSummary = {
              ...existing,
              title: meta.title,
              updated_at: now,
              message_count: existing.message_count + 2,
            }
            return [updated, ...prev.filter((item) => item.id !== meta.conversation_id)]
          }
          return [
            {
              id: meta.conversation_id,
              title: meta.title,
              created_at: now,
              updated_at: now,
              message_count: 2,
            },
            ...prev,
          ]
        })
      }

      const handleTool = (event: ToolEvent) => {
        if (live.done) return
        const call = event.call
        if (event.type === 'call_started' && call) {
          const next: ToolCall = { ...call, status: call.status ?? 'running' }
          const exists = live.toolCalls.some((item) => item.id && item.id === next.id)
          live.toolCalls = exists
            ? live.toolCalls.map((item) => (item.id === next.id ? { ...item, ...next } : item))
            : [...live.toolCalls, next]
          flushLive()
        } else if (event.type === 'call_completed' && call) {
          const index = live.toolCalls.findIndex((item) => item.id === call.id)
          if (index >= 0) {
            const merged: ToolCall = { ...live.toolCalls[index], ...call, status: call.status ?? 'completed' }
            live.toolCalls = live.toolCalls.map((item, i) => (i === index ? merged : item))
          } else {
            live.toolCalls = [...live.toolCalls, { ...call, status: call.status ?? 'completed' }]
          }
          flushLive()
        }
      }

      const handleError = (error: StreamError) => {
        live.done = true
        flushLive({ status: 'error', error_message: error.message })
      }

      try {
        await streamChat(
          {
            conversationId: conversationIdAtStart,
            content,
            model: currentSettings.model,
            thinking: currentSettings.thinking,
            webSearch: currentSettings.webSearch,
          },
          {
            onMeta: handleMeta,
            onReasoning: (delta) => {
              live.reasoning += delta
              scheduleFlush()
            },
            onContent: (delta) => {
              if (live.firstContentAt === null) live.firstContentAt = performance.now()
              live.content += delta
              scheduleFlush()
            },
            onTool: handleTool,
            onSources: (sources) => {
              live.sources = sources
              flushLive()
            },
            onDone: () => {
              live.done = true
              if (live.firstContentAt === null) live.firstContentAt = performance.now()
              flushLive({ status: 'completed' })
            },
            onError: handleError,
          },
          controller.signal,
        )
        if (!live.done) {
          live.done = true
          flushLive({ status: 'error', error_message: '连接中断，回答可能不完整' })
        }
      } catch (error) {
        if (isAbortError(error)) {
          flushLive({ status: 'stopped' }, live)
        } else if (error instanceof ChatStreamError) {
          if (error.status === 404) {
            // Conversation no longer exists: roll back optimistic messages.
            setMessages((prev) => prev.filter((m) => m.id !== live.token && m.id !== tempUserId))
            if (conversationIdAtStart !== null) {
              setConversations((prev) => prev.filter((item) => item.id !== conversationIdAtStart))
              activeIdRef.current = null
              setActiveId(null)
              // The selected conversation vanished on the server (deleted elsewhere):
              // reload the list so the sidebar reflects reality after a page refresh.
              fetchListRef.current()
            }
          } else {
            live.done = true
            flushLive({ status: 'error', error_message: error.message })
          }
          showToast(error.message)
        } else {
          live.done = true
          flushLive({ status: 'error', error_message: '发送失败，请稍后重试' })
          showToast('发送失败，请稍后重试')
        }
      } finally {
        finish()
      }
    },
    [flushLive, scheduleFlush, showToast],
  )

  // Abort any in-flight stream when the chat unmounts (logout / page change).
  useEffect(() => {
    return () => {
      abortRef.current?.abort()
      if (frameRef.current !== null) cancelAnimationFrame(frameRef.current)
      if (elapsedTimerRef.current) window.clearInterval(elapsedTimerRef.current)
      if (toastTimer.current) window.clearTimeout(toastTimer.current)
    }
  }, [])

  const activeConversation = conversations.find((item) => item.id === activeId) ?? null

  return {
    settings,
    updateSettings,
    conversations,
    activeId,
    activeConversation,
    messages,
    loadingList,
    listError,
    loadingConversation,
    streaming,
    elapsedSeconds,
    toast,
    showToast,
    selectConversation,
    newConversation,
    renameConversation,
    removeConversation,
    sendMessage,
    stopStreaming,
  }
}

export type ChatController = ReturnType<typeof useChat>
