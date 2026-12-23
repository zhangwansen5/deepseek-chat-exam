import { useCallback, useEffect, useRef, useState } from 'react'
import {
  createConversation,
  deleteConversation as deleteConversationApi,
  getConversation,
  listConversations,
  renameConversation as renameConversationApi,
} from '../api/conversations'
import { ApiError } from '../api/http'
import type { ConversationSummary, UiMessage } from '../types'
import { useSettings } from './useSettings'

export interface Toast {
  id: number
  message: string
}

export function useChat() {
  const { settings, updateSettings } = useSettings()
  const [conversations, setConversations] = useState<ConversationSummary[]>([])
  const [activeId, setActiveId] = useState<number | null>(null)
  const [messages, setMessages] = useState<UiMessage[]>([])
  const [loadingList, setLoadingList] = useState(true)
  const [listError, setListError] = useState('')
  const [loadingConversation, setLoadingConversation] = useState(false)
  const [toast, setToast] = useState<Toast | null>(null)
  const activeIdRef = useRef<number | null>(null)
  const toastTimer = useRef<number | null>(null)

  const showToast = useCallback((message: string) => {
    setToast({ id: Date.now(), message })
    if (toastTimer.current) window.clearTimeout(toastTimer.current)
    toastTimer.current = window.setTimeout(() => setToast(null), 3600)
  }, [])

  const selectConversation = useCallback(
    async (id: number) => {
      activeIdRef.current = id
      setActiveId(id)
      setLoadingConversation(true)
      try {
        const detail = await getConversation(id)
        if (activeIdRef.current !== id) return
        setMessages(detail.messages.map((message) => ({ ...message })))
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

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        const items = await listConversations()
        if (cancelled) return
        setConversations(items)
        setLoadingList(false)
        if (items.length > 0) void selectConversation(items[0].id)
      } catch (error) {
        if (cancelled) return
        setListError(error instanceof Error ? error.message : '加载会话失败')
        setLoadingList(false)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [selectConversation])

  const newConversation = useCallback(async () => {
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
    toast,
    showToast,
    selectConversation,
    newConversation,
    renameConversation,
    removeConversation,
    setMessages,
    activeIdRef,
  }
}

export type ChatController = ReturnType<typeof useChat>
