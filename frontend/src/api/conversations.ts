import type { ConversationDetail, ConversationSummary } from '../types'
import { apiFetch } from './http'

export async function listConversations(): Promise<ConversationSummary[]> {
  const data = await apiFetch<{ items: ConversationSummary[] }>('/api/conversations')
  return data.items
}

export function createConversation(title?: string): Promise<ConversationSummary> {
  return apiFetch<ConversationSummary>('/api/conversations', {
    method: 'POST',
    body: title ? { title } : {},
  })
}

export function getConversation(id: number): Promise<ConversationDetail> {
  return apiFetch<ConversationDetail>(`/api/conversations/${id}`)
}

export function renameConversation(id: number, title: string): Promise<ConversationSummary> {
  return apiFetch<ConversationSummary>(`/api/conversations/${id}`, {
    method: 'PATCH',
    body: { title },
  })
}

export function deleteConversation(id: number): Promise<void> {
  return apiFetch<void>(`/api/conversations/${id}`, { method: 'DELETE' })
}
